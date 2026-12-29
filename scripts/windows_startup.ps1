# Use the Windows Startup folder of the current, non-elevated user.
[CmdletBinding()]
param(
    [Parameter(Mandatory)][ValidateSet('Install','Check','Start','Disable')][string]$Mode,
    [Parameter(Mandatory)][string]$ProfilePath,
    [Parameter(Mandatory)][string]$Pythonw
)
$ErrorActionPreference='Stop'
$homePath=(Resolve-Path -LiteralPath $ProfilePath).ProviderPath
$exe=(Resolve-Path -LiteralPath $Pythonw).ProviderPath
if ([IO.Path]::GetFileName($exe) -ne 'pythonw.exe') {throw 'Use the project virtual environment pythonw.exe'}
$scriptPath=(Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..\windows_relay.py')).ProviderPath
$folder=[Environment]::GetFolderPath('Startup')
if (-not $folder) {throw 'Startup folder unavailable'}
$link=Join-Path $folder 'BLACKWALL DataOps.lnk'
$arguments='-I -B "'+$scriptPath+'" "'+$homePath+'"'
$stop=Join-Path $homePath 'stop.requested'
$ws=New-Object -ComObject WScript.Shell
function Assert-DataOpsLink {
    if (-not (Test-Path -LiteralPath $link)) {throw 'Missing shortcut'}
    $item=$ws.CreateShortcut($link)
    if ($item.TargetPath -ne $exe -or $item.Arguments -cne $arguments -or $item.WorkingDirectory -ne $homePath) {throw 'Different startup entry. No change.'}
}
if ($Mode -eq 'Install' -and -not (Test-Path -LiteralPath $link)) {
    if (-not (Test-Path -LiteralPath (Join-Path $homePath 'settings.json'))) {throw 'Missing settings'}
    if (Test-Path -LiteralPath $stop) {throw 'Stop marker present'}
    $item=$ws.CreateShortcut($link)
    $item.TargetPath=$exe
    $item.Arguments=$arguments
    $item.WorkingDirectory=$homePath
    $item.Description='BLACKWALL DataOps local reporting relay'
    $item.WindowStyle=7
    $item.Save()
}
Assert-DataOpsLink
if ($Mode -eq 'Disable') {
    $disabled=Join-Path $homePath ('disabled-'+[guid]::NewGuid().ToString('N')+'.lnk')
    if (-not (Test-Path -LiteralPath $stop)) {New-Item -ItemType File -Path $stop | Out-Null}
    Move-Item -LiteralPath $link -Destination $disabled
    Write-Output 'Disabled for this user. Relay stop requested. PostgreSQL is independent.'
    return
}
if (Test-Path -LiteralPath $stop) {throw 'Stop marker present'}
if ($Mode -eq 'Start') {
    Start-Process -FilePath $link -WindowStyle Hidden
}
Write-Output 'User startup shortcut verified.'
