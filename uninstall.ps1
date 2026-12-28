$ErrorActionPreference='Stop'
$dir=Join-Path $env:LOCALAPPDATA 'Programs\CodexMiniBar'
if (!(Test-Path -LiteralPath $dir)) {return}
if ((Get-Item -LiteralPath $dir).LinkType) {throw 'Unrecognized install.'}
if (!(Get-ChildItem -LiteralPath $dir -Force)) {Write-Output 'Empty directory. Nothing to uninstall.';return}
if ((Get-Content -LiteralPath "$dir\minibar.install" -Raw).Trim() -ne 'CodexMiniBar-v1') {throw 'Unrecognized install.'}
$exe=Join-Path $dir 'CodexMiniBar.exe'
if (Get-Process CodexMiniBar -ErrorAction SilentlyContinue | Where-Object Path -eq $exe) {throw 'Exit MiniBar via the tray first.'}
foreach($folder in 'Programs','Startup'){
    $ln=Join-Path ([Environment]::GetFolderPath($folder)) 'Codex MiniBar.lnk'
    if ((Test-Path -LiteralPath $ln) -and (New-Object -ComObject WScript.Shell).CreateShortcut($ln).TargetPath -eq $exe) {Remove-Item -LiteralPath $ln}
}
foreach($name in 'layout.txt','stats.py','python.path','CodexMiniBar.exe','minibar.install','uninstall.ps1'){
    $file=Join-Path $dir $name
    if(Test-Path -LiteralPath $file -PathType Leaf){Remove-Item -LiteralPath $file}
}
if (!(Get-ChildItem -LiteralPath $dir -Force)){[IO.Directory]::Delete($dir,$false)}
