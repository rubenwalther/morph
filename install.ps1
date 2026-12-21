# Morph: install with one line, in a normal PowerShell window (not as administrator):
#
#   irm https://raw.githubusercontent.com/rubenwalther/morph/main/install.ps1 | iex
#
# What it does: checks for 64-bit Windows 10 version 2004 (build 19041) or newer, installs uv (https://docs.astral.sh/uv/)
# if it is missing, downloads this repository as a ZIP from GitHub into %USERPROFILE%\morph, runs "uv sync" (with the GPU
# extra if nvidia-smi is there, and once more without it if that fails), installs Chromium for the swarm, creates the desktop
# and Start menu shortcut, and tells you what to do next.
# It never asks for keys and never needs administrator rights. Running it again updates the code; it never overwrites your
# einstellungen.toml or regeln.toml (a changed regeln.toml arrives as regeln.neu.toml next to yours). It stops if
# %USERPROFILE%\morph already exists and does not contain Morph. The only thing it removes is its own temporary
# download folder in %TEMP%.

& {
    $ErrorActionPreference = "Stop"
    $Repo = "rubenwalther/morph"          # GitHub user/repository
    $Branch = "main"
    $Ziel = Join-Path $env:USERPROFILE "morph"

    function Schritt([string]$text) { Write-Host "`n== $text" -ForegroundColor Cyan }
    function Halt([string]$text) { Write-Host $text -ForegroundColor Yellow }

    # 0. Requirements: not as administrator, x64, Windows 10 2004 or newer
    $ich = [Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()
    if ($ich.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
        Halt "Please run this in a normal PowerShell window, not as administrator."
        return
    }
    $arch = $env:PROCESSOR_ARCHITECTURE
    if ($env:PROCESSOR_ARCHITEW6432) { $arch = $env:PROCESSOR_ARCHITEW6432 }  # 32-bit PowerShell on 64-bit Windows
    if ($arch -ne "AMD64") {
        Halt "Morph needs 64-bit Windows on an x64 processor (this PC: $arch). Nothing was installed."
        return
    }
    $build = 0
    try {
        $build = [int](Get-ItemProperty -Path "HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion" -Name CurrentBuildNumber).CurrentBuildNumber
    } catch {
        $build = [Environment]::OSVersion.Version.Build
    }
    if ($build -lt 19041) {
        Halt "Morph needs Windows 10 version 2004 (build 19041) or newer, or Windows 11 (this PC: build $build). Nothing was installed."
        return
    }

    # 1. The target folder: missing, empty or an earlier Morph; anything else stays untouched
    if (Test-Path -LiteralPath $Ziel) {
        $inhalt = @(Get-ChildItem -LiteralPath $Ziel -Force -ErrorAction SilentlyContinue)
        $projekt = Join-Path $Ziel "pyproject.toml"
        $istMorph = (Test-Path -LiteralPath (Join-Path $Ziel "dirigent\__init__.py")) -and (Test-Path -LiteralPath $projekt) -and
            (Select-String -LiteralPath $projekt -Pattern '^name = "dirigent"' -Quiet)
        if ($inhalt.Count -gt 0 -and -not $istMorph) {
            Halt "The folder $Ziel already exists and does not contain Morph. Nothing was changed there."
            Halt "Rename or move that folder, then run the install line again."
            return
        }
    }

    # 2. uv (the official installer from astral, in its own PowerShell process)
    if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
        Schritt "Installing uv"
        powershell -NoProfile -ExecutionPolicy ByPass -Command "irm https://astral.sh/uv/install.ps1 | iex"
        $env:Path = "$env:USERPROFILE\.local\bin;$env:USERPROFILE\.cargo\bin;$env:Path"
        if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
            Halt "uv was installed but is not on PATH yet. Open a new PowerShell window and run the install line again."
            return
        }
    }

    # 3. Code as ZIP from GitHub (no git needed), in a temporary folder of its own
    Schritt "Downloading $Repo ($Branch) to $Ziel"
    $tmp = Join-Path $env:TEMP ("morph-install-" + [guid]::NewGuid().ToString("N"))
    New-Item -ItemType Directory -Path $tmp | Out-Null
    try {
        $zip = Join-Path $tmp "repo.zip"
        $entpackt = Join-Path $tmp "repo"
        $alterFortschritt = $ProgressPreference
        $ProgressPreference = "SilentlyContinue"  # the progress bar makes Invoke-WebRequest very slow in Windows PowerShell 5.1
        try {
            Invoke-WebRequest -Uri "https://github.com/$Repo/archive/refs/heads/$Branch.zip" -OutFile $zip -UseBasicParsing
        } finally {
            $ProgressPreference = $alterFortschritt
        }
        Expand-Archive -LiteralPath $zip -DestinationPath $entpackt -Force
        $quelle = Get-ChildItem -LiteralPath $entpackt -Directory | Select-Object -First 1
        if ($null -eq $quelle -or -not (Test-Path (Join-Path $quelle.FullName "pyproject.toml"))) {
            throw "The download does not look like the $Repo repository."
        }
        New-Item -ItemType Directory -Force -Path $Ziel | Out-Null
        $behalten = @()
        foreach ($datei in @("einstellungen.toml", "regeln.toml")) {
            if (Test-Path -LiteralPath (Join-Path $Ziel $datei)) {
                $behalten += $datei
                Write-Host "Keeping your $datei."
            }
        }
        $robo = @($quelle.FullName, $Ziel, "/E", "/NFL", "/NDL", "/NJH", "/NJS", "/NP")
        if ($behalten.Count -gt 0) { $robo += @("/XF") + $behalten }  # never overwrite your own settings and rules
        robocopy @robo | Out-Null
        if ($LASTEXITCODE -ge 8) { throw "Copying to $Ziel failed (robocopy $LASTEXITCODE)." }
        $neueRegeln = Join-Path $quelle.FullName "regeln.toml"
        $eigeneRegeln = Join-Path $Ziel "regeln.toml"
        if (($behalten -contains "regeln.toml") -and (Test-Path -LiteralPath $neueRegeln)) {
            if ((Get-FileHash -LiteralPath $neueRegeln).Hash -ne (Get-FileHash -LiteralPath $eigeneRegeln).Hash) {
                Copy-Item -LiteralPath $neueRegeln -Destination (Join-Path $Ziel "regeln.neu.toml") -Force
                Halt "The new version brings a different regeln.toml (for example more blocked banks). Yours was kept;"
                Halt "the new one is $Ziel\regeln.neu.toml. Compare them and copy over what you want."
            }
        }
    } finally {
        # Only the temporary folder created above by this script, never anything else.
        if ((Split-Path -Leaf $tmp) -like "morph-install-*" -and (Test-Path -LiteralPath $tmp)) {
            Remove-Item -LiteralPath $tmp -Recurse -Force -ErrorAction SilentlyContinue
        }
    }

    # 4. Packages
    Push-Location $Ziel
    try {
        $extras = @()
        if (Get-Command nvidia-smi -ErrorAction SilentlyContinue) {
            $extras = @("--extra", "gpu")
            Write-Host "NVIDIA GPU found: speech recognition will run on the GPU."
        }
        Schritt "uv sync $($extras -join ' ') (1 to 2 GB the first time, 5 to 15 minutes)"
        uv sync @extras
        if ($LASTEXITCODE -ne 0 -and $extras.Count -gt 0) {
            Halt "The GPU packages did not install (exit $LASTEXITCODE). Trying once without them; speech recognition will use the CPU."
            uv sync
        }
        if ($LASTEXITCODE -ne 0) { throw "uv sync failed (exit $LASTEXITCODE)." }

        Schritt "Chromium for the swarm (about 150 MB)"
        uv run playwright install chromium
        if ($LASTEXITCODE -ne 0) { Halt "Chromium did not install. Later: uv run playwright install chromium" }

        Schritt "Desktop and Start menu shortcut"
        uv run python -m dirigent.app verknuepfung
        if ($LASTEXITCODE -ne 0) { Halt "No shortcut. Start with: uv run dirigent start" }
    } finally {
        Pop-Location
    }

    Write-Host "`nMorph is installed in $Ziel." -ForegroundColor Green
    Write-Host "Windows must allow desktop apps to use the microphone: Settings, Privacy & security, Microphone."
    Write-Host "Next: choose how Morph talks to Claude (see the README, 'How Morph talks to Claude')."
    Write-Host "  Default, Anthropic API key:  cd `"$Ziel`"; uv run dirigent schluessel anthropic"
    Write-Host "  Or Claude Code with your own login: install Claude Code, run 'claude' and log in yourself,"
    Write-Host "  then set  weg = `"abo`"  under [gehirn] in $Ziel\einstellungen.toml"
    Write-Host "Then check step by step:  cd `"$Ziel`"; uv run dirigent pruefen"
    Write-Host "Start: the 'Dirigent' shortcut on the desktop, or  uv run dirigent start"
}
