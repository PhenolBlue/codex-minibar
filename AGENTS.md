# Installing Codex MiniBar on request

1. Use a normal interactive Windows x64 user session. Clone https://github.com/PhenolBlue/codex-minibar.git into a fresh folder or use an extracted checkout. Review README.md, install.ps1, uninstall.ps1, Bar.cs, Worker.cs, stats.py and test_stats.py before running code.
2. Check for Windows PowerShell, .NET Framework 4.x and Python 3.11+ with sqlite3. No pip dependencies. If Python is missing and dependency installation is authorized, use a user installation such as `winget install -e --id Python.Python.3.12 --scope user` and refresh PATH. Never request tokens or upload local logs.
3. From the repository root run `powershell.exe -NoProfile -File .\install.ps1 -CheckOnly`. Require exit code zero. For an upgrade, exit the installed copy via its tray menu first. Respect local execution policy.
4. Run `powershell.exe -NoProfile -File .\install.ps1`. This starts the app and enables login startup by default. Respect opt-outs via -NoStart and -NoAutoStart.
5. Verify the process path and shortcut target using PowerShell. For a default install expect one matching process and two matching targets.

```powershell
$exe = "$env:LOCALAPPDATA\Programs\CodexMiniBar\CodexMiniBar.exe"
Get-Process CodexMiniBar | Where-Object Path -eq $exe | Select-Object Path,Responding
foreach ($folder in 'Programs','Startup') {
    $link = Join-Path ([Environment]::GetFolderPath($folder)) 'Codex MiniBar.lnk'
    (New-Object -ComObject WScript.Shell).CreateShortcut($link).TargetPath -eq $exe
}
```

Report the installed path, startup state and any unverified UI behavior. Do not start a paid conversation to test. For removal follow README.md. Keep personal paths, logs, databases and generated binaries out of commits.
