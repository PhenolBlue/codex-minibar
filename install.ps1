[CmdletBinding()]
param([switch]$CheckOnly,[switch]$NoStart,[switch]$NoAutoStart)
$ErrorActionPreference = 'Stop'
$fx = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319'
$csc = Join-Path $fx 'csc.exe'
if (!(Test-Path -LiteralPath $csc)) {throw '64-bit .NET Framework compiler not found.'}
$python = $null
foreach ($tool in 'python.exe','py.exe','python3.exe') {
    $cmd = Get-Command $tool -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if (!$cmd) {continue}
    $options = @()
    if ($tool -eq 'py.exe') {$options = @('-3')}
    try {
        $found = & $cmd.Source @options -I -B -c "import sys,sqlite3; assert sys.version_info >= (3,11); print(sys.executable)"
        if ($LASTEXITCODE -eq 0 -and $found -and (Test-Path -LiteralPath $found)) {$python=$found;break}
    } catch {continue}
}
if (!$python) {throw 'Install Python 3.11 or newer and restart the terminal.'}
$stage=Join-Path $env:TEMP ('MiniBar-'+[guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $stage | Out-Null
try {
    $build=Join-Path $stage 'CodexMiniBar.exe'
    & $csc /nologo /target:winexe /codepage:65001 "/out:$build" "/r:$fx\WPF\UIAutomationClient.dll" "/r:$fx\WPF\UIAutomationTypes.dll" "/r:$fx\WPF\WindowsBase.dll" "$PSScriptRoot\Bar.cs"
    if ($LASTEXITCODE -ne 0) {throw 'Build failed'}
    Copy-Item -LiteralPath "$PSScriptRoot\stats.py" -Destination $stage
    [IO.File]::WriteAllText("$stage\python.path",$python)
    & $python -I -B "$PSScriptRoot\test_stats.py"
    if ($LASTEXITCODE -ne 0) {throw 'Stats checks failed'}
    $test=Start-Process -FilePath $build -ArgumentList '--preview' -WorkingDirectory $stage -WindowStyle Hidden -Wait -PassThru
    if ($test.ExitCode -ne 0 -or !(Test-Path "$stage\styles.png")) {throw 'Preview failed'}
    if ($CheckOnly) {Write-Output 'Build, rendering and synthetic stats tests passed.';return}
    $dir=Join-Path $env:LOCALAPPDATA 'Programs\CodexMiniBar'
    $exe=Join-Path $dir 'CodexMiniBar.exe'
    if (Get-Process -Name CodexMiniBar -ErrorAction SilentlyContinue) {throw 'Exit the existing MiniBar from the tray first.'}
    $shell=New-Object -ComObject WScript.Shell
    $links=@{}
    foreach($folder in 'Programs','Startup'){
        $path=Join-Path ([Environment]::GetFolderPath($folder)) 'Codex MiniBar.lnk'
        $link=$shell.CreateShortcut($path)
        if ((Test-Path -LiteralPath $path) -and $link.TargetPath -ne $exe) {throw "Shortcut already in use: $path"}
        $links[$folder]=$path
    }
    if (Test-Path -LiteralPath $dir) {
        if ((Get-Item -LiteralPath $dir).LinkType -or (Get-Content -LiteralPath "$dir\minibar.install" -Raw).Trim() -ne 'CodexMiniBar-v1') {throw 'Unrecognized installation directory.'}
    } else {New-Item -ItemType Directory -Path $dir | Out-Null}
    foreach($name in 'CodexMiniBar.exe','stats.py','python.path'){Copy-Item -LiteralPath "$stage\$name" -Destination $dir -Force}
    Copy-Item -LiteralPath "$PSScriptRoot\uninstall.ps1" -Destination $dir -Force
    Set-Content -LiteralPath "$dir\minibar.install" -Value 'CodexMiniBar-v1'
    foreach($folder in 'Programs','Startup'){
        $path=$links[$folder]
        if ($folder -eq 'Startup' -and $NoAutoStart) {
            if(Test-Path -LiteralPath $path){Remove-Item -LiteralPath $path}
            continue
        }
        $link=$shell.CreateShortcut($path)
        $link.TargetPath=$exe
        $link.Arguments=''
        $link.WorkingDirectory=$dir
        $link.Save()
    }
    if (!$NoStart) {Start-Process -FilePath $exe -WorkingDirectory $dir -WindowStyle Hidden}
    Write-Output "Installed: $exe"
} finally {
    if ((Resolve-Path -LiteralPath $stage).Path -eq $stage -and !(Get-Item -LiteralPath $stage).LinkType) {
        Get-ChildItem -LiteralPath $stage -File | Remove-Item -Force
        [IO.Directory]::Delete($stage,$false)
    }
}
