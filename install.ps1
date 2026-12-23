# Morph: install with one line, in a normal PowerShell window (not as administrator):
#
#   irm https://raw.githubusercontent.com/rubenwalther/morph/main/install.ps1 | iex
#
# What it does: checks for 64-bit Windows 10 version 2004 (build 19041) or newer, installs uv (https://docs.astral.sh/uv/)
# if it is missing, downloads this repository as a ZIP from GitHub into %USERPROFILE%\morph, runs "uv sync" (with the GPU
# extra if nvidia-smi is there, and once more without it if that fails), installs Chromium for the swarm, creates the desktop
# and Start menu shortcuts "Morph" (they replace your older ones named "Dirigent", also in autostart), and at the end
# asks how Morph should think: [1] an Anthropic API key (typed hidden, stored in the Windows Credential Manager, never in
# a file), [2] Claude Code with your own Claude account (it only checks that the
# program "claude" is installed; it never reads Claude Code's login), [3] a local Ollama model. Press Enter to skip; when
# PowerShell cannot ask (non-interactive), it only prints the steps. The first start asks the same question if nothing is set.
# It never needs administrator rights. Running it again updates the code; it never overwrites your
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

    # A running Morph keeps files open that "uv sync" wants to replace: ask to quit it first
    $laeuft = @(Get-Process -Name python, pythonw -ErrorAction SilentlyContinue | Where-Object { $_.Path -like "$Ziel\.venv\*" })
    if ($laeuft.Count -gt 0) {
        Halt "Morph is running. Quit it first (taskbar icon, Quit), then run the install line again. Nothing was changed."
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
        # What you added yourself earlier (the voice Piper, Gemini for the swarm): "uv sync" without it would remove it again
        $eigene = @()
        $pakete = Join-Path $Ziel ".venv\Lib\site-packages"
        if (Test-Path -LiteralPath (Join-Path $pakete "piper")) { $eigene += @("--extra", "piper") }
        if (Test-Path -LiteralPath (Join-Path $pakete "google\genai")) { $eigene += @("--extra", "gemini") }
        $extras = $eigene
        $gpu = [bool](Get-Command nvidia-smi -ErrorAction SilentlyContinue)
        if ($gpu) {
            $extras = @("--extra", "gpu") + $eigene
            Write-Host "NVIDIA GPU found: speech recognition will run on the GPU."
        }
        Schritt "uv sync $($extras -join ' ') (1 to 2 GB the first time, 5 to 15 minutes)"
        uv sync @extras
        if ($LASTEXITCODE -ne 0 -and $gpu) {
            Halt "The GPU packages did not install (exit $LASTEXITCODE). Trying once without them; speech recognition will use the CPU."
            uv sync @eigene
        }
        if ($LASTEXITCODE -ne 0) { throw "uv sync failed (exit $LASTEXITCODE)." }

        # Does the speech recognition and the window library load? Both need the Visual C++ runtime, which a fresh Windows may lack
        uv run python -c "import faster_whisper, PySide6.QtWidgets"
        if ($LASTEXITCODE -ne 0) {
            Halt "Some packages do not load. Usually the Microsoft Visual C++ runtime is missing:"
            Halt "install https://aka.ms/vs/17/release/vc_redist.x64.exe, then run the install line again."
        }

        Schritt "Chromium for the swarm (about 150 MB)"
        uv run playwright install chromium
        if ($LASTEXITCODE -ne 0) { Halt "Chromium did not install. Later: uv run playwright install chromium" }

        Schritt "Desktop and Start menu shortcut"
        uv run python -m dirigent.app verknuepfung
        if ($LASTEXITCODE -ne 0) { Halt "No shortcut. Start with: uv run morph start" }
    } finally {
        Pop-Location
    }

    Write-Host "`nMorph is installed in $Ziel." -ForegroundColor Green
    Write-Host "Windows must allow desktop apps to use the microphone: Settings, Privacy & security, Microphone."

    # 5. How Morph thinks (the same choice as on the first start; skipped without an interactive console)
    $wahl = ""
    $fragen = [Environment]::UserInteractive -and -not [Console]::IsInputRedirected -and
        -not ([Environment]::GetCommandLineArgs() | Where-Object { $_ -like "-NonI*" })
    if ($fragen) {
        Schritt "How should Morph think?"
        Write-Host "  [1] Anthropic API key (pay per use, key from console.anthropic.com)"
        Write-Host "  [2] Claude Code with your own Claude account (you install it and log in yourself)"
        Write-Host "  [3] Ollama, a local brain on this PC (free, much weaker)"
        try { $wahl = (Read-Host "Choice (1, 2, 3, or Enter to decide later)").Trim() } catch { $wahl = "" }
    }
    Push-Location $Ziel
    try {
        if ($wahl -eq "1") {
            uv run morph setup api
            if ($LASTEXITCODE -ne 0) { Halt "No key saved. Later: cd `"$Ziel`"; uv run morph setup api (or just start; the first start asks again)." }
        } elseif ($wahl -eq "2") {
            uv run morph setup claude-code
            if ($LASTEXITCODE -ne 0) { Halt "Not set up yet. Do what is written above; the first start asks again." }
        } elseif ($wahl -eq "3") {
            uv run morph setup local
            if ($LASTEXITCODE -ne 0) { Halt "Not set up yet. Do what is written above; the first start asks again." }
        } else {
            Write-Host "Next: choose how Morph thinks (or just start it; the first start asks):"
            Write-Host "  Anthropic API key:              cd `"$Ziel`"; uv run morph setup api"
            Write-Host "  Claude Code with your own login: install Claude Code (irm https://claude.ai/install.ps1 | iex), run 'claude' once"
            Write-Host "                                   and log in yourself, then: cd `"$Ziel`"; uv run morph setup claude-code"
            Write-Host "  Local Ollama model:             cd `"$Ziel`"; uv run morph setup local"
        }
    } finally {
        Pop-Location
    }
    Write-Host "Check step by step:  cd `"$Ziel`"; uv run morph check"
    Write-Host "Start: the 'Morph' shortcut on the desktop, or  cd `"$Ziel`"; uv run morph start"
}
